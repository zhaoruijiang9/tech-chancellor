"""Pinned package metadata and exact local file comparison; never installs or runs."""
from __future__ import annotations

import json
import re
import stat
from pathlib import Path

from .official_skill_catalog import API, NAME, REPO, PREFIX, COMPLETE, LATEST, _oid, _catalog_stale
from .official_release_watch import _fetch_json, _read_state, _reason
from .local_inventory import STATE, _atomic, _git_blob, _read, _safe, read_policy
from .models import utc_now

MAX_FILES = 64
MAX_FILE = 2_000_000
MAX_TOTAL = 8_000_000
SAFE_PART = re.compile(r"[A-Za-z0-9_.-]{1,128}")
DOCS = {".md", ".txt", ".rst"}
CODE = {".py", ".js", ".ts", ".mjs", ".cjs", ".ps1", ".sh", ".bat", ".cmd", ".exe", ".dll", ".so", ".rb", ".go", ".rs"}


def validate_tree(reply, entry):
    if not isinstance(reply, dict) or reply.get("sha") != _oid(entry["package_tree"]) or reply.get("truncated") is not False:
        raise ValueError("OFFICIAL_PACKAGE_COMPLETE_TREE_REQUIRED")
    rows = reply.get("tree")
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_FILES * 3:
        raise ValueError("OFFICIAL_PACKAGE_TREE_LIMIT")
    files, seen, total = [], set(), 0
    for r in rows:
        if not isinstance(r, dict) or not isinstance(r.get("path"), str):
            raise ValueError("OFFICIAL_PACKAGE_PATH_REJECTED")
        path = r["path"]
        parts = path.split("/")
        if len(parts) > 8 or any(not SAFE_PART.fullmatch(p) or p in {".", ".."} or p.endswith(".") for p in parts) or path.casefold() in seen:
            raise ValueError("OFFICIAL_PACKAGE_PATH_REJECTED")
        seen.add(path.casefold())
        if r["type"] == "tree" and r["mode"] == "040000":
            _oid(r["sha"])
            continue
        if r["type"] != "blob" or r["mode"] not in {"100644", "100755"}:
            raise ValueError("OFFICIAL_PACKAGE_LINK_OR_SPECIAL_FILE")
        size = r["size"]
        if type(size) is not int or not 0 <= size <= MAX_FILE:
            raise ValueError("OFFICIAL_PACKAGE_FILE_LIMIT")
        total += size
        suffix = Path(path).suffix.lower()
        kind = "EXECUTABLE_OR_SCRIPT" if r["mode"] == "100755" or suffix in CODE else "DOCUMENTATION" if suffix in DOCS else "OTHER_ASSET_REVIEW"
        files.append({"path": path, "blob": _oid(r["sha"]), "bytes": size, "mode": r["mode"], "class": kind})
    if len(files) > MAX_FILES or total > MAX_TOTAL or not any(f["path"] == "SKILL.md" and f["blob"] == entry["entry_blob"] for f in files):
        raise ValueError("OFFICIAL_PACKAGE_ENTRY_OR_SIZE_MISMATCH")
    return sorted(files, key=lambda f: f["path"])


def _ordinary(path):
    s = path.lstat()
    return not stat.S_ISLNK(s.st_mode) and not getattr(s, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


def _current_pin(policy, entry, commit):
    name = entry["name"]
    if not policy.get("enabled") or policy.get("official_skill_catalog") is not True:
        return None
    if (name in policy.get("protected_skills", ()) or name in policy.get("retired_intentionally", ())
            or entry.get("protected") is not False or entry.get("managed") is not False
            or entry.get("local_status") != "ENTRY_EXACT_MATCH" or not NAME.fullmatch(name)):
        return None
    pin = policy.get("official_pins", {}).get(name, {})
    expected_url = REPO + "/tree/" + _oid(commit) + "/" + PREFIX + name
    if entry.get("url") != expected_url or pin.get("url") != expected_url:
        return None
    if pin.get("files", {}).get("SKILL.md") != _oid(entry["entry_blob"]):
        return None
    return pin


def compare_local(root, entry, catalog, files, *, home=None):
    # Only explicitly pinned, individually registered ordinary HOME skills;
    # managed plugins/user customized or absent skills are left untouched.
    pin = _current_pin(read_policy(root), entry, catalog["commit"])
    expected = {f["path"]: f for f in files}
    if not pin or any(expected.get(path, {}).get("blob") != blob for path, blob in pin["files"].items()):
        return {"status": "NOT_COMPARED", "reason": "CURRENT_OFFICIAL_PIN_REQUIRED"}
    manifest = _read_state(root, root / STATE / "last-complete.json")
    match = [r for r in manifest.get("skills", []) if r.get("name") == entry["name"]]
    if (manifest.get("status") != "OBSERVED" or manifest.get("registry", {}).get("error_count") != 0
            or len(match) != 1):
        return {"status": "NOT_COMPARED", "reason": "REGISTERED_PIN_UNAVAILABLE"}
    r = match[0]
    source = r.get("source") or {}
    home = (home or Path.home()).absolute()
    package = home / ".codex" / "skills" / entry["name"]
    if (r.get("enabled") is not True or r.get("protected") or r.get("scope") != "user" or r.get("plugin_id")
            or r.get("git_blob") != entry["entry_blob"] or source.get("class") != "OFFICIAL_PIN"
            or source.get("version") != catalog["commit"] or source.get("source") != entry["url"]
            or Path(r.get("path", "")).absolute() != package / "SKILL.md"):
        return {"status": "NOT_COMPARED", "reason": "EXACT_OFFICIAL_PIN_REQUIRED"}
    _safe(root, package, (home / ".codex" / "skills",))
    if not package.is_dir() or not _ordinary(package):
        raise ValueError("OFFICIAL_PACKAGE_LOCAL_SCOPE_REJECTED")
    local = set()
    stack = [package]
    dirs = entries_seen = 0
    while stack:
        folder = _safe(root, stack.pop(), (package,))
        dirs += 1
        if dirs > MAX_FILES * 2:
            raise ValueError("OFFICIAL_PACKAGE_LOCAL_LIMIT")
        for child in folder.iterdir():
            entries_seen += 1
            if entries_seen > MAX_FILES * 3:
                raise ValueError("OFFICIAL_PACKAGE_LOCAL_LIMIT")
            if not _ordinary(child):
                raise ValueError("OFFICIAL_PACKAGE_LOCAL_LINK_REJECTED")
            _safe(root, child, (package,))
            if child.is_dir():
                stack.append(child)
            elif child.is_file():
                local.add(child.relative_to(package).as_posix())
                if len(local) > MAX_FILES:
                    raise ValueError("OFFICIAL_PACKAGE_LOCAL_LIMIT")
            else:
                raise ValueError("OFFICIAL_PACKAGE_LOCAL_SPECIAL_FILE")
    modified = []
    for rel in sorted(local & expected.keys()):
        f = expected[rel]
        target = _safe(root, package / rel, (package,))
        if not _ordinary(target):
            raise ValueError("OFFICIAL_PACKAGE_LOCAL_LINK_REJECTED")
        if target.stat().st_size != f["bytes"]:
            modified.append(rel)
            continue
        data = _read(root, target, (package,), MAX_FILE)
        if len(data) != f["bytes"] or _git_blob(data) != f["blob"]:
            modified.append(rel)
    missing = sorted(expected.keys() - local)
    extra = sorted(local - expected.keys())
    return {"status": "EXACT_FILE_CONTENT_MATCH" if not (modified or missing or extra) else "DIFFERENCE_REVIEW_REQUIRED",
            "matching": len(local & expected.keys()) - len(modified), "modified": modified, "missing": missing, "extra_names_only": extra,
            "qualification": "File contents and names only; no local extra file contents read, no execution or installation."}


def inspect_package(root: Path, name: str, *, cached=False):
    root = root.resolve()
    if not isinstance(name, str) or not NAME.fullmatch(name):
        raise ValueError("OFFICIAL_SKILLS_NAME_REQUIRED")
    policy = read_policy(root)
    if not policy.get("enabled") or policy.get("official_skill_catalog") is not True:
        return {"status": "DISABLED"}
    catalog = _read_state(root, root / COMPLETE)
    latest = _read_state(root, root / LATEST)
    entries = [x for x in catalog.get("skills", []) if x["name"] == name]
    if catalog.get("status") != "OBSERVED" or len(entries) != 1:
        return {"status": "NOT_IN_OBSERVED_CATALOG"}
    entry = entries[0]
    commit = _oid(catalog["commit"])
    if entry["url"] != REPO + "/tree/" + commit + "/" + PREFIX + name:
        raise ValueError("OFFICIAL_SKILLS_CATALOG_REQUIRED")
    pin = _oid(entry["package_tree"])
    path = root / STATE / "official-skill-packages" / (name + ".json")
    if cached:
        saved = _read_state(root, path)
        if saved.get("commit") != commit or saved.get("package_tree") != pin:
            return {"status": "NO_MATCHING_PACKAGE_METADATA"}
        reply = saved["tree"]
    else:
        reply = _fetch_json(API + "/git/trees/" + pin + "?recursive=1", 524288)
    files = validate_tree(reply, entry)
    if not cached:
        _atomic(root, path, json.dumps({"commit": commit, "package_tree": pin, "observed_at": utc_now(), "tree": reply}, ensure_ascii=False, indent=2))
    try:
        local = compare_local(root, entry, catalog, files)
    except (OSError, ValueError, KeyError, TypeError) as error:
        local = {"status": "LOCAL_COMPARISON_UNAVAILABLE", "reason": _reason(error)}
    return {"status": "VERIFIED_PACKAGE_METADATA", "name": name, "source": entry["url"], "commit": commit, "package_tree": pin,
            "catalog_stale": _catalog_stale(catalog, latest), "cached": cached, "files": files, "local_comparison": local,
            "executable_or_script_count": sum(f["class"] == "EXECUTABLE_OR_SCRIPT" for f in files),
            "automatic_install": False, "automatic_update": False, "executed": False, "entire_package_safety_reviewed": False}


def _comparison_counts(value):
    """Do not include local filenames or paths in scheduled receipts."""
    if not value:
        return None
    result = {"status": value["status"]}
    if "matching" in value:
        result["matching"] = value["matching"]
        for key in ("modified", "missing", "extra_names_only"):
            result[key + "_count"] = len(value[key])
    return result


def observe_pinned_packages(root: Path, now=None):
    """Bounded scheduled maintenance: at most two explicit pins, cache first.
    Failed metadata requests are not retried repeatedly in the same UTC day.
    """
    root = root.resolve()
    policy = read_policy(root)
    if not policy.get("enabled") or policy.get("official_skill_catalog") is not True:
        return {"status": "DISABLED"}
    catalog = _read_state(root, root / COMPLETE)
    if catalog.get("status") != "OBSERVED":
        return {"status": "NOT_OBSERVED"}
    day = str(now or utc_now())[:10]
    state = root / STATE / "official-package-maintenance.json"
    old = _read_state(root, state)
    attempted = set(old.get("network_attempted", [])) if old.get("utc_day") == day else set()
    candidates = sorted((entry for entry in catalog["skills"] if _current_pin(policy, entry, catalog["commit"])),
                        key=lambda entry: entry["name"])
    # Continue after the last pair instead of rechecking only the first two.
    start = next((i for i, entry in enumerate(candidates) if entry["name"] > old.get("last_name", "")), 0)
    rows = []
    for entry in (candidates[start:] + candidates[:start])[:2]:
        name = entry["name"]
        try:
            result = inspect_package(root, name, cached=True)
            if result["status"] == "NO_MATCHING_PACKAGE_METADATA" and name not in attempted:
                attempted.add(name)
                # Persist before requesting so failures cannot spin on a bad network.
                _atomic(root, state, json.dumps({"utc_day": day, "network_attempted": sorted(attempted), "rows": rows}, ensure_ascii=False))
                result = inspect_package(root, name)
            rows.append({"name": name, "status": result["status"], "local_comparison": _comparison_counts(result.get("local_comparison")),
                         "executable_or_script_count": result.get("executable_or_script_count"), "cached": result.get("cached")})
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            rows.append({"name": name, "status": "OBSERVATION_UNAVAILABLE", "reason": _reason(error)})
    result = {"status": "OBSERVED" if rows and all(x["status"] == "VERIFIED_PACKAGE_METADATA" for x in rows) else "PARTIAL" if rows else "NO_EXPLICIT_PIN",
              "utc_day": day, "network_attempted": sorted(attempted), "rows": rows,
              "automatic_install": False, "automatic_update": False, "executed": False}
    if rows:
        result["last_name"] = rows[-1]["name"]
    _atomic(root, state, json.dumps(result, ensure_ascii=False, indent=2))
    return result
