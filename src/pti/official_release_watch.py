"""Optional, anonymous observation of stable Codex CLI metadata and release notes."""
from __future__ import annotations

import hashlib
import json
import re
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from .local_inventory import STATE, _atomic, _read, read_policy
from .models import utc_now

SOURCE = "https://registry.npmjs.org/@openai%2Fcodex/latest"
REPOSITORY = "https://github.com/openai/codex"
RELEASE_API = "https://api.github.com/repos/openai/codex/releases/tags/rust-v"
VERSION = re.compile(r"([0-9]{1,9})\.([0-9]{1,9})\.([0-9]{1,9})")
MAX_BYTES = 131072
NOTES_BYTES = 524288


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("UNEXPECTED_RELEASE_REDIRECT")


def _fetch_json(url, limit):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    request = urllib.request.Request(url, headers={
        "User-Agent": "TechChancellor public release metadata reader", "Accept": "application/json"})
    try:
        with opener.open(request, timeout=10) as response:
            if response.geturl() != url:
                raise ValueError("UNEXPECTED_RELEASE_SOURCE")
            data = response.read(limit + 1)
            if len(data) > limit:
                raise ValueError("RELEASE_METADATA_BYTE_BUDGET")
            return json.loads(data)
    except urllib.error.HTTPError as error:
        error.close()
        raise


def parse_metadata(value):
    if not isinstance(value, dict):
        raise ValueError("OFFICIAL_METADATA_OBJECT_REQUIRED")
    version = value.get("version")
    repository = value.get("repository")
    if (value.get("name") != "@openai/codex" or not isinstance(version, str)
            or not VERSION.fullmatch(version) or not isinstance(repository, dict)
            or repository.get("url") != "git+" + REPOSITORY + ".git"):
        raise ValueError("OFFICIAL_STABLE_SOURCE_IDENTITY_REQUIRED")
    return {"name": value["name"], "version": version, "source": SOURCE,
            "repository": REPOSITORY, "release_notes": REPOSITORY + "/releases/tag/rust-v" + version,
            "upstream_claim_only": True}


def fetch():
    return parse_metadata(_fetch_json(SOURCE, MAX_BYTES))


def parse_notes(value, version):
    """Bind advisory text to the exact stable npm version. Never visit embedded links."""
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError("RELEASE_VERSION_REQUIRED")
    tag = "rust-v" + version
    url = REPOSITORY + "/releases/tag/" + tag
    if (not isinstance(value, dict) or value.get("tag_name") != tag or value.get("html_url") != url
            or value.get("draft") is not False or value.get("prerelease") is not False
            or not isinstance(value.get("body"), str) or not value["body"].strip()
            or not isinstance(value.get("published_at"), str)):
        raise ValueError("RELEASE_TAG_MISMATCH")
    if datetime.fromisoformat(value["published_at"].replace("Z", "+00:00")).utcoffset() is None:
        raise ValueError("RELEASE_TIME_REQUIRED")
    body = value["body"]
    # Keep a small, attributable excerpt per relevant area, never executable content.
    highlights = {}
    areas = {"CLI": r"\bcodex (?:exec|review)\b", "MCP": r"\bmcp\b",
             "CONTEXT": r"\b(?:compaction|context window|context overflow)\b",
             "WINDOWS": r"\bwindows\b", "SKILLS": r"\bskills?\b"}
    for line in body.splitlines():
        if not line.startswith(("- ", "* ")):
            continue
        text = " ".join(line[2:].split())
        for area, pattern in areas.items():
            if area not in highlights and re.search(pattern, text, re.IGNORECASE):
                highlights[area] = text[:300]
                break
    return {"status": "OBSERVED", "url": url, "published_at": value["published_at"],
            "body_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
            "highlights": highlights, "upstream_claim_only": True}


def compare(installed, published):
    if not isinstance(installed, str):
        return "LOCAL_VERSION_UNKNOWN"
    match = VERSION.fullmatch(installed)
    latest = VERSION.fullmatch(published)
    if not match or not latest:
        return "VERSION_COMPARISON_UNAVAILABLE"
    local, new = tuple(map(int, match.groups())), tuple(map(int, latest.groups()))
    if new > local:
        return "REVIEW_AVAILABLE_VERSION"
    return "CURRENT_STABLE" if new == local else "LOCAL_AHEAD_OF_STABLE"


def _read_state(root, path):
    if not path.exists():
        return {}
    value = json.loads(_read(root, path, (root / STATE,), 8_000_000).decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("RELEASE_STATE_OBJECT_REQUIRED")
    return value


def _reason(error):
    if isinstance(error, urllib.error.HTTPError):
        return "HTTP_" + str(error.code)
    if isinstance(error, ValueError) and re.fullmatch(r"(?:OFFICIAL|UNEXPECTED|RELEASE)_[A-Z_]+", str(error)):
        return str(error)
    return type(error).__name__


def refresh(root: Path, now=None, *, force=False):
    from .autonomous_intelligence import collection_day_due
    root = root.resolve()
    policy = read_policy(root)
    if not policy.get("enabled"):
        return {"status": "DISABLED"}
    out = root / STATE / "official-release-latest.json"
    previous = root / STATE / "official-release-last-complete.json"
    now = now or utc_now()
    last = _read_state(root, out)
    if last and not force and not collection_day_due(last["observed_at"], now):
        return {"status": "NOT_DUE", "observation_status": last["status"],
                "comparison": last.get("comparison")}
    manifest = _read_state(root, root / STATE / "latest.json")
    raw = manifest.get("registry", {}).get("cli_version") or ""
    installed = (raw.partition("/")[2] or None) if manifest.get("status") == "OBSERVED" else None
    result = {"status": "PARTIAL", "observed_at": now, "installed_version": installed,
              "local_observed_at": manifest.get("observed_at"), "source": SOURCE,
              "automatic_upgrade": False, "notes": {"status": "DISABLED"}}
    try:
        current = fetch()
        prior = _read_state(root, previous)
        version = current["version"]
        result.update(status="OBSERVED", published=current, comparison=compare(installed, version),
                      changed_from_previous_observation=bool(prior and prior["published"]["version"] != version),
                      recommendation="Review compatibility and rollback before any change.")
        if policy.get("release_notes"):
            try:
                result["notes"] = parse_notes(_fetch_json(RELEASE_API + version, NOTES_BYTES), version)
            except (OSError, ValueError, TypeError) as error:
                result["notes"] = {"status": "UNAVAILABLE", "reason": _reason(error)}
        if result["notes"]["status"] != "UNAVAILABLE":
            _atomic(root, previous, json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, TypeError) as error:
        result.update(status="PARTIAL", reason=_reason(error))
    _atomic(root, out, json.dumps(result, ensure_ascii=False, indent=2))
    return result


def release_summary(root: Path) -> dict:
    """Small display projection. No network request, skill data or local paths."""
    root = root.resolve()
    try:
        if not read_policy(root).get("enabled"):
            return {"status": "DISABLED"}
        result = _read_state(root, root / STATE / "official-release-latest.json")
        if not result:
            return {"status": "NOT_OBSERVED"}
        notes = result.get("notes", {})
        return {"status": result["status"], "observed_at": result["observed_at"],
                "installed_version": result.get("installed_version"),
                "published_version": result.get("published", {}).get("version"),
                "comparison": result.get("comparison"), "notes_status": notes.get("status"),
                "areas": list(notes.get("highlights", {})), "automatic_upgrade": False}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {"status": "OBSERVATION_UNAVAILABLE"}
