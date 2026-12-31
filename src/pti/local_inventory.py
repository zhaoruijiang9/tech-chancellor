"""Read-only local capability observation. Never executes a skill or updates Codex."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from .models import utc_now
from .protected_roots import check_target

STATE = Path("state/local-inventory")
POLICY = Path("config/local_inventory.json")


def _safe(root: Path, candidate: Path, allowed: tuple[Path, ...]) -> Path:
    """Reject escapes/reparse targets before reading, including protected roots."""
    path = candidate.absolute()
    resolved = check_target(root, path)
    if not any(resolved.is_relative_to(a.absolute()) for a in allowed):
        raise ValueError("INVENTORY_SCOPE_REJECTED")
    return resolved


def _read(root: Path, path: Path, allowed: tuple[Path, ...], maximum: int = 2_000_000) -> bytes:
    path = _safe(root, path, allowed)
    if not path.is_file() or path.stat().st_size > maximum:
        raise ValueError("INVENTORY_FILE_UNAVAILABLE")
    with path.open("rb") as source:
        data = source.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError("INVENTORY_FILE_UNAVAILABLE")
    return data


def read_policy(root: Path) -> dict:
    path = root / POLICY
    if not path.exists():
        return {}
    policy = json.loads(_read(root, path, (root,)).decode("utf-8-sig"))
    if (not isinstance(policy, dict) or type(policy.get("enabled")) is not bool
            or type(policy.get("release_notes", False)) is not bool
            or type(policy.get("official_skill_catalog", False)) is not bool):
        raise ValueError("INVENTORY_POLICY_BOOLEAN_REQUIRED")
    for key in ("protected_skills", "retired_intentionally"):
        names = policy.get(key, [])
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            raise ValueError("INVENTORY_POLICY_NAMES_REQUIRED")
    pins = policy.get("official_pins", {})
    if not isinstance(pins, dict):
        raise ValueError("INVENTORY_PIN_REQUIRED")
    for pin in pins.values():
        if (not isinstance(pin, dict) or not isinstance(pin.get("url"), str)
                or not re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+/tree/[a-f0-9]{40}/[\w./-]+", pin["url"])
                or not isinstance(pin.get("files"), dict) or not 1 <= len(pin["files"]) <= 32):
            raise ValueError("INVENTORY_PIN_REQUIRED")
        for relative, expected in pin["files"].items():
            if (not re.fullmatch(r"[\w./-]+", relative) or Path(relative).anchor
                    or ".." in Path(relative).parts or not isinstance(expected, str)
                    or not re.fullmatch(r"[a-f0-9]{40}", expected)):
                raise ValueError("INVENTORY_PIN_FILE_REQUIRED")
    return policy


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def _native_cli(root: Path, home: Path) -> Path | None:
    # Known official npm layout; do not execute arbitrary binaries in PATH.
    npm = home / "AppData/Roaming/npm/node_modules/@openai/codex/node_modules/@openai"
    candidates = [
        npm / "codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe",
        npm / "codex-win32-arm64/vendor/aarch64-pc-windows-msvc/bin/codex.exe",
    ]
    for path in candidates:
        if _safe(root, path, (npm,)) == path and path.is_file():
            return path
    return None


def _cli_version(user_agent: str) -> str | None:
    # The caller name can contain spaces, e.g. "Codex Desktop/0.179.0".
    match = re.match(r"^[^/()\r\n]{1,100}/([0-9]+\.[0-9]+\.[0-9]+(?:[-+][\w.-]+)?)(?=\s|$)", user_agent)
    return "codex-cli/" + match[1] if match else None


def _list_registered(root: Path, home: Path, timeout: float = 15) -> dict:
    """Only initialize and skills/list through stdio; no model, account or task call."""
    cli = _native_cli(root, home)
    if cli is None:
        return {"status": "CLI_UNAVAILABLE", "skills": [], "error_count": None}
    proc = subprocess.Popen([str(cli), "app-server", "--listen", "stdio://"], cwd=str(home),
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    lines = queue.Queue()
    def read():
        try:
            for line in proc.stdout:
                lines.put(line)
        finally:
            lines.put(None)
    threading.Thread(target=read, daemon=True).start()
    def send(message):
        proc.stdin.write(json.dumps(message) + "\n")
        proc.stdin.flush()
    def request(identifier):
        import time
        end = time.monotonic() + timeout
        while True:
            remaining = end - time.monotonic()
            if remaining <= 0:
                raise queue.Empty
            line = lines.get(timeout=remaining)
            if line is None:
                raise ValueError("APP_SERVER_CLOSED")
            value = json.loads(line)
            if value.get("id") == identifier:
                if "error" in value:
                    raise ValueError("APP_SERVER_RPC_FAILED")
                return value["result"]
    try:
        send({"id": 1, "method": "initialize", "params": {
            "clientInfo": {"name": "pti-local-inventory", "version": "1.0"}}})
        init = request(1)
        send({"method": "initialized", "params": {}})
        send({"id": 2, "method": "skills/list",
              "params": {"cwds": [str(home)], "forceReload": True}})
        data = request(2)["data"]
        if len(data) != 1 or Path(data[0]["cwd"]).resolve() != home.resolve():
            raise ValueError("APP_SERVER_SCOPE_MISMATCH")
        result = data[0]
        rows = result.get("skills")
        if (not isinstance(rows, list) or not isinstance(result.get("errors"), list)
                or not all(isinstance(row, dict) and isinstance(row.get("name"), str)
                           and isinstance(row.get("path"), str) and type(row.get("enabled")) is bool
                           for row in rows)):
            raise ValueError("APP_SERVER_SKILLS_SHAPE")
        return {"status": "OBSERVED", "skills": result["skills"],
                "error_count": len(result.get("errors", [])),
                "cli_version": _cli_version(init.get("userAgent", "")),
                "scope": "HOME", "cli_sha256": _digest(cli.read_bytes())}
    except (OSError, ValueError, KeyError, queue.Empty, TypeError) as error:
        return {"status": "CLI_OBSERVATION_FAILED", "skills": [], "error_count": None,
                "reason": type(error).__name__}
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=4)
        proc.stdin.close()
        proc.stdout.close()


def _source(path: Path, home: Path, plugin_id: str | None, name: str, policy: dict) -> dict:
    codex = home/".codex/skills"
    agents = home/".agents/skills"
    cache = home/".codex/plugins/cache"
    if path.is_relative_to(cache):
        parts = path.relative_to(cache).parts
        return {"class": "MANAGED_PLUGIN_CACHE", "identity": plugin_id,
                "version": parts[2] if len(parts) >= 4 else None,
                "update_channel": "MANAGED_BY_HOST", "rollback": "HOST_MANAGED_ONLY"}
    if path.is_relative_to(codex/".system"):
        return {"class": "SYSTEM_SKILL", "version": None,
                "update_channel": "CODEX_MANAGED", "rollback": "HOST_MANAGED_ONLY"}
    if name in policy.get("official_pins", {}):
        return {"class": "OFFICIAL_PIN", "source": policy["official_pins"][name]["url"],
                "version": policy["official_pins"][name]["url"].split("/tree/")[1].split("/")[0],
                "rollback": "APPROVED_BACKUP_THEN_ARCHIVE"}
    if path.is_relative_to(agents):
        return {"class": "LOCAL_AGENTS_SKILL", "version": None,
                "rollback": "APPROVED_BACKUP_THEN_RESTORE"}
    return {"class": "LOCAL_SKILL_UNVERIFIED_ORIGIN", "version": None,
            "rollback": "APPROVED_BACKUP_THEN_RESTORE"}


def _skill(root: Path, home: Path, row: dict, policy: dict, allowed: tuple[Path, ...]) -> dict:
    name = str(row["name"])
    value: dict[str, Any] = {"name": name, "scope": row.get("scope"),
                             "enabled": row.get("enabled") is True,
                             "plugin_id": row.get("pluginId"),
                             "protected": name in policy.get("protected_skills", []),
                             "registration": "APP_SERVER", "path": None, "sha256": None}
    try:
        raw = Path(row["path"])
        path = _safe(root, raw, allowed)
        if path.name != "SKILL.md":
            raise ValueError("SKILL_ENTRY_REQUIRED")
        data = _read(root, path, allowed)
        value.update(path=str(path), sha256=_digest(data), git_blob=_git_blob(data), source=_source(path, home, value["plugin_id"],name,policy))
        # Pin comparison uses the exact historical three blobs, not current upstream.
        pins = policy.get("official_pins", {}).get(name, {}).get("files")
        if pins:
            checks = {}
            for relative, expected in pins.items():
                try:
                    checks[relative] = _git_blob(_read(root, path.parent/relative, (path.parent,))) == expected
                except (OSError,ValueError):
                    checks[relative] = False
            value["pinned_file_match"] = checks
        value["integrity"] = "ENTRY_READABLE"
        value["description"] = str(row.get("description") or "")[:500]
    except (OSError,ValueError,KeyError,TypeError):
        value["integrity"] = "UNAVAILABLE_OR_OUT_OF_SCOPE"
    return value


def _local_entries(root: Path, home: Path) -> dict:
    """Inspect only immediate local skill entries; aliases are not duplicate installs."""
    codex = home/".codex/skills"
    agents = home/".agents/skills"
    allowed = (codex, agents)
    entries = []
    errors = []
    for directory in (codex, codex/".system", agents):
        try:
            if _safe(root,directory,allowed) != directory.absolute() or not directory.is_dir():
                continue
            for folder in sorted(directory.iterdir()):
                if folder.name.startswith("."):
                    continue
                try:
                    real = _safe(root,folder,allowed)
                    if not real.is_dir():
                        continue
                    entry = real/"SKILL.md"
                    if _safe(root,entry,(real,)) == entry and entry.is_file():
                        data = _read(root, entry, allowed)
                        entries.append({"path": str(folder/"SKILL.md"), "resolved_path": str(entry),
                                        "sha256": _digest(data), "alias": real != folder.absolute(),
                                        "managed_by_host": directory == codex/".system"})
                except (OSError,ValueError):
                    errors.append("LOCAL_ENTRY_SCOPE_OR_READ_ERROR")
        except (OSError,ValueError):
            errors.append("LOCAL_ROOT_UNAVAILABLE")
    return {"entries": entries, "errors": errors}


def _cache(root: Path, home: Path, registered: list[dict]) -> list[dict]:
    cache = home/".codex/plugins/cache"
    result = []
    if _safe(root, cache, (cache,)) != cache or not cache.is_dir():
        return result
    # No plugin code/config/credentials opened, only cache identity/version metadata.
    for market in sorted(cache.iterdir()):
        if _safe(root,market,(cache,)) != market.absolute() or not market.is_dir():
            continue
        for package in sorted(market.iterdir()):
            if _safe(root,package,(cache,)) != package.absolute() or not package.is_dir():
                continue
            versions = []
            for folder in sorted(package.iterdir()):
                if _safe(root,folder,(cache,)) == folder.absolute() and folder.is_dir():
                    versions.append(folder.name)
            identity = package.name+"@"+market.name
            matches = [s["name"] for s in registered if s.get("plugin_id")==identity and s["enabled"]]
            result.append({"plugin_id":identity,"cached_versions_or_aliases":versions,
                           "registered_enabled_skills":matches,
                           "status":"HAS_REGISTERED_ENABLED_SKILL" if matches else "CACHE_ONLY_AVAILABILITY_UNKNOWN",
                           "runtime_or_account_tested":False})
    return result


def _history(root: Path, home: Path, registered: list[dict], policy: dict) -> dict:
    """Machine-local receipts, not discovery. Never read historical config files."""
    base = home/".codex/skill-backups"
    folder = policy.get("maintenance_receipt")
    if not isinstance(folder, str) or not re.fullmatch(r"maintenance-[0-9]{8}-[0-9]{6}", folder):
        return {"status": "NOT_CONFIGURED", "not_new_discovery": True}
    day = base / folder
    try:
        def snapshot(name):
            value = json.loads(_read(root, day/name, (base,)).decode("utf-8-sig"))
            return value["result"]["data"][0]["skills"]
        before, after = snapshot("cli-skills-before.json"), snapshot("cli-skills-after.json")
        counts = lambda rows: {"total":len(rows),"enabled":sum(s.get("enabled") is True for s in rows)}
        current = {s["name"] for s in registered if s["enabled"]}
        after_names = {s["name"] for s in after if s.get("enabled")}
        rows = list(csv.DictReader(_read(root,day/"skill-inventory.csv",(base,)).decode("utf-8-sig").splitlines()))
        historical_archived = sorted({r["skill"] for r in rows if r.get("action")=="archived"})
        return {"status":"HISTORICAL_RECEIPTS_READ", "not_new_discovery":True,
                "before":counts(before),"after":counts(after),
                "archived":historical_archived,
                "additions_since_backup":sorted(current-after_names),
                "missing_since_backup":sorted(after_names-current),
                "intentionally_retired":policy.get("retired_intentionally",[]),
                "pin_matches":{s["name"]:s["pinned_file_match"] for s in registered if "pinned_file_match" in s}}
    except (OSError,ValueError,KeyError,TypeError):
        return {"status":"HISTORICAL_RECEIPTS_UNAVAILABLE","not_new_discovery":True}


def suggestions(skills: list[dict], entries: list[dict], policy: dict, previous: dict | None = None) -> list[dict]:
    items = []
    def add(name, action, reason, rollback="NO_CHANGE"):
        items.append({"subject":name,"action":action,"reason":reason,"rollback":rollback,"automatic_change":False})
    names = Counter(s["name"].casefold() for s in skills if s["enabled"])
    known = {s["name"]:s for s in skills}
    hashes = {}
    for s in skills:
        if s["enabled"] and s.get("sha256") and s.get("path"):
            hashes.setdefault(s["sha256"],set()).add(s["path"])
    for s in skills:
        name = s["name"]
        if s["integrity"] != "ENTRY_READABLE":
            add(name,"INVESTIGATE_ENTRY","App-server registration exists but entry is not safely readable")
        if not s["enabled"]:
            add(name,"REVIEW_DISABLED","Native registry marks disabled; not permission to enable or remove")
        if names[name.casefold()] > 1:
            add(name,"REVIEW_DUPLICATE","Multiple enabled same-name registry entries; compare scope and contents")
        if s.get("sha256") and len(hashes.get(s["sha256"],set()))>1:
            add(name,"REVIEW_IDENTICAL_ENTRY","Identical entry hash at distinct enabled locations; compare supporting files before any retirement")
        if s.get("pinned_file_match") and not all(s["pinned_file_match"].values()):
            add(name,"REVIEW_PIN_DRIFT","Historical official pin differs; do not overwrite local edits",s["source"]["rollback"])
        if s["protected"]:
            add(name,"PRESERVE_CUSTOM","Protected or intentionally tailored; upstream replacement requires explicit comparison")
    for name in policy.get("protected_skills",[]):
        if name not in known and name not in policy.get("retired_intentionally",[]):
            add(name,"INVESTIGATE_MISSING","Expected tailored skill absent from native HOME registry; verify scope and backup")
    registered_paths = {s.get("path") for s in skills}
    for entry in entries:
        if not entry["alias"] and not entry.get("managed_by_host") and entry["resolved_path"] not in registered_paths:
            add(entry["path"],"REVIEW_NOT_REGISTERED","Local skill entry exists but was not in observed registry; not assumed broken")
    if previous and previous.get("status") == "OBSERVED":
        old = {(s["name"],s.get("path")):s for s in previous["skills"]}
        new = {(s["name"],s.get("path")):s for s in skills}
        # Cache directory paths include the host's version. A uniquely
        # registered skill from the same managed plugin/scope can therefore
        # move without becoming a new capability. Only pair unambiguous
        # observations; never collapse different providers, duplicate
        # registrations, missing identities or opaque entries.
        def managed_key(row):
            source = row.get("source") or {}
            if (source.get("class") != "MANAGED_PLUGIN_CACHE"
                    or not source.get("identity") or not source.get("version")
                    or not row.get("scope") or not row.get("path")
                    or not row.get("sha256")):
                return None
            return (row["name"].casefold(), row["scope"], source["identity"])
        old_keys = Counter(managed_key(row) for row in previous["skills"])
        new_keys = Counter(managed_key(row) for row in skills)
        removed = {managed_key(row): key for key, row in old.items()
                   if key not in new and managed_key(row) is not None
                   and old_keys[managed_key(row)] == 1}
        paired_old = set()
        for k,s in new.items():
            mk = managed_key(s)
            if k not in old and mk in removed and new_keys[mk] == 1:
                former_key = removed[mk]
                former = old[former_key]
                paired_old.add(former_key)
                source, former_source = s["source"], former["source"]
                changed = former["sha256"] != s["sha256"]
                version_changed = former_source["version"] != source["version"]
                action = "REVIEW_MANAGED_VERSION_CHANGE" if version_changed else "REVIEW_MANAGED_ENTRY_RELOCATED"
                reason = (f"Same observed managed registration: {source['identity']} "
                          f"{former_source['version']} -> {source['version']}; "
                          f"entry SHA-256 {'changed' if changed else 'unchanged'}; "
                          f"enablement {'changed' if former['enabled'] != s['enabled'] else 'unchanged'}. "
                          "Whole-package compatibility and runtime use are not established.")
                add(s["name"], action, reason, "HOST_MANAGED_ONLY")
                # Last-complete is replaced at the next observation; retain
                # the exact before/after facts in this advisory comparison.
                items[-1]["before"] = {k: former.get(k) for k in ("path","sha256","enabled","scope")}
                items[-1]["before"]["version"] = former_source["version"]
                items[-1]["after"] = {k: s.get(k) for k in ("path","sha256","enabled","scope")}
                items[-1]["after"]["version"] = source["version"]
                items[-1]["managed_identity"] = source["identity"]
                continue
            former = old.get(k)
            if former and former.get("sha256") and s.get("sha256") and former["sha256"] != s["sha256"]:
                add(s["name"],"REVIEW_CONTENT_CHANGE","SKILL.md SHA-256 changed since prior real observation; not an upstream release")
            elif former and former["enabled"] != s["enabled"]:
                add(s["name"],"REVIEW_ENABLEMENT_CHANGE","Native registration enablement changed")
            elif not former:
                add(s["name"],"REVIEW_NEW_REGISTRATION","New since previous real observation; assess actual utility")
        for k,s in old.items():
            if k not in new and k not in paired_old:
                add(s["name"],"REVIEW_REMOVED_REGISTRATION","Previous observed entry absent; distinguish deliberate change or scope/loader issue")
    return items


def inventory(root: Path, *, home: Path | None = None, previous: dict | None = None, now: str | None = None) -> dict:
    root = root.resolve()
    home = (home or Path.home()).absolute()
    policy = read_policy(root)
    allowed = (home/".codex/skills",home/".agents/skills",home/".codex/plugins/cache")
    try:
        result = _list_registered(root, home)
    except (OSError, ValueError, subprocess.SubprocessError, AttributeError) as error:
        result = {"status": "CLI_OBSERVATION_FAILED", "reason": type(error).__name__,
                  "skills": [], "error_count": None}
    skills = [_skill(root,home,row,policy,allowed) for row in result.pop("skills")]
    local = _local_entries(root,home)
    try:
        cache = _cache(root,home,skills)
        plugin_error = False
    except (OSError,ValueError):
        cache,plugin_error = [],True
    tools = [{"name":n,"path_observed":bool(shutil.which(n)),
              "runtime":"NOT_TESTED_BY_INVENTORY"} for n in ("git","gh","node","npm","python","ffmpeg","ffprobe","docker")]
    tools.append({"name":"codex","runtime":result["status"],"version":result.get("cli_version")})
    tools.append({"name":"inventory_python","runtime":"RUNNING","version":sys.version.split()[0]})
    complete = (result["status"] == "OBSERVED" and result["error_count"] == 0
                and not local["errors"] and not plugin_error
                and all(s["integrity"] == "ENTRY_READABLE" for s in skills))
    observed_paths = {s["path"] for s in skills}
    managed_unlisted = [entry["path"] for entry in local["entries"]
                        if entry.get("managed_by_host") and entry["resolved_path"] not in observed_paths]
    # Partial registry is not proof of absence; do not replace last successful baseline.
    report = {"schema_version":1,"observed_at":now or utc_now(),"status":"OBSERVED" if complete else "PARTIAL",
              "registry":result,"skills":skills,"local_entries":local,"managed_plugin_cache":cache,
              "plugin_cache_error":plugin_error,"tools":tools,"native_scope":"HOME registry only; desktop remote services not tested",
              "history":_history(root,home,skills,policy) if complete else {"status":"SKIPPED_PARTIAL"},
              "summary":{"registered":len(skills),"enabled":sum(s["enabled"] for s in skills),
                         "local_entries":len(local["entries"]),"aliases":sum(s["alias"] for s in local["entries"]),
                         "managed_unlisted":len(managed_unlisted) if complete else None,
                         "cached_plugins":len(cache),"integrity_missing":sum(s["integrity"]!="ENTRY_READABLE" for s in skills)},
              "recommendations":suggestions(skills, local["entries"],policy,previous) if complete else [],
              "automatic_install":False,"automatic_update":False,"automatic_retire":False}
    return report


def _atomic(root: Path, target: Path, data: str):
    if not target.absolute().is_relative_to(root / STATE) or check_target(root,target)!=target.absolute():
        raise ValueError("INVENTORY_OUTPUT_LINK_REJECTED")
    target.parent.mkdir(parents=True,exist_ok=True)
    temp = None
    try:
        with NamedTemporaryFile("w", encoding="utf-8", dir=target.parent, prefix=".pti-inventory-", delete=False) as f:
            temp = Path(f.name)
            f.write(data)
        temp.replace(target)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def refresh(root: Path, now: str | None = None, *, force: bool = False) -> dict:
    """Persist advisory inventory, daily in existing loop; no changes outside PTI state."""
    root = root.resolve()
    if not read_policy(root).get("enabled"):
        return {"status":"DISABLED"}
    latest=root/STATE/"latest.json"
    baseline=root/STATE/"last-complete.json"
    def read(path):
        if not path.exists():
            return None
        value = json.loads(_read(root,path,(root,),8_000_000).decode("utf-8"))
        if not isinstance(value,dict):
            raise ValueError("INVENTORY_STATE_OBJECT_REQUIRED")
        return value
    last=read(latest)
    now=now or utc_now()
    from .autonomous_intelligence import collection_day_due
    if last and not force and not collection_day_due(last["observed_at"],now):
        return {"status":"NOT_DUE","summary":last["summary"],"observation_status":last["status"]}
    prior=read(baseline)
    result=inventory(root,previous=prior,now=now)
    encoded=json.dumps(result,ensure_ascii=False,indent=2)
    actionable=[x for x in result["recommendations"] if x["action"]!="PRESERVE_CUSTOM"]
    history=result["history"]
    lines=["# Local capability maintenance", "",f"Observed: {now}; {result['status']}",
           f"Registered: {result['summary']['registered']}; enabled: {result['summary']['enabled']}; loader errors: {result['registry']['error_count']}",
           "Cache entries do not establish runtime availability. No skill scripts were executed.",
           "System entries absent from the HOME listing are host-managed. Their availability remains unknown.",
           "",
           "## Review candidates"]
    lines.extend([f"- {x['subject']}: {x['action']} – {x['reason']} (rollback: {x['rollback']})" for x in actionable] or ["- No evidenced review candidate in completed observation; partial results do not prove absence."])
    lines.extend(["","Historical evidence is retrospective, not discovery.","Protected/custom skills retained; no automatic installation, update or rollback."])
    # A failed report must leave the previous comparison and daily retry intact.
    _atomic(root,root/STATE/"maintenance.md","\n".join(lines)+"\n")
    if result["status"] == "OBSERVED":
        _atomic(root, baseline, encoded)
    _atomic(root, latest, encoded)
    return {"status":result["status"],"summary":result["summary"],"actionable":actionable,
            "historical_evidence":history,"report":str(root/STATE/"maintenance.md")}


def manifest_summary(root: Path) -> dict:
    """Existing personal-profile/health presentation, not qualified capability adoption."""
    root=root.resolve()
    path=root/STATE/"latest.json"
    try:
        if not read_policy(root).get("enabled"):
            return {"status":"DISABLED"}
        if not path.exists():
            return {"status":"NOT_OBSERVED"}
        value=json.loads(_read(root,path,(root,),8_000_000).decode("utf-8"))
        return {"status":value["status"],"observed_at":value["observed_at"],
                "summary":value["summary"],"review_candidates":sum(r["action"]!="PRESERVE_CUSTOM" for r in value["recommendations"]),
                "report":str(root/STATE/"maintenance.md"),"activation_evidence":False}
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return {"status":"OBSERVATION_UNAVAILABLE"}
