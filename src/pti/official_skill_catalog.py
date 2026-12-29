"""Bounded official curated skills catalogue observation; no installation or execution."""
from __future__ import annotations

import base64
import binascii
import json
import re
from collections import Counter
from pathlib import Path

from .local_inventory import STATE, _atomic, _git_blob, read_policy
from .models import utc_now
from .official_release_watch import _fetch_json, _read_state, _reason

REPO = "https://github.com/openai/skills"
API = "https://api.github.com/repos/openai/skills"
OID = re.compile(r"[0-9a-f]{40}")
PREFIX = "skills/.curated/"
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,99}")
LATEST = STATE / "official-skills-latest.json"
COMPLETE = STATE / "official-skills-last-complete.json"


def _oid(value):
    if not isinstance(value, str) or not OID.fullmatch(value):
        raise ValueError("OFFICIAL_SKILLS_OID_REQUIRED")
    return value


def fetch_catalog():
    # Exact anonymous endpoints, two bounded metadata reads, never fetch a skill body.
    ref = _fetch_json(API + "/commits/main", 524288)
    commit, tree = _oid(ref["sha"]), _oid(ref["commit"]["tree"]["sha"])
    return parse_catalog(_fetch_json(API + "/git/trees/" + tree + "?recursive=1", 2097152),
                         commit, tree)


def parse_catalog(value, commit, tree):
    _oid(commit); _oid(tree)
    if (not isinstance(value, dict) or value.get("sha") != tree
            or value.get("truncated") is not False or not isinstance(value.get("tree"), list)
            or not 1 <= len(value["tree"]) <= 12000):
        raise ValueError("OFFICIAL_SKILLS_COMPLETE_TREE_REQUIRED")
    folders, entries = {}, {}
    for row in value["tree"]:
        if not isinstance(row, dict):
            raise ValueError("OFFICIAL_SKILLS_TREE_ROW_REQUIRED")
        path = row.get("path")
        if not isinstance(path, str) or not path.startswith(PREFIX):
            continue
        parts = path[len(PREFIX):].split("/")
        if not NAME.fullmatch(parts[0]):
            continue
        name = parts[0]
        if len(parts) == 1:
            if (row.get("type") != "tree" or row.get("mode", "040000") != "040000"
                    or name in folders):
                raise ValueError("OFFICIAL_SKILLS_FOLDER_REQUIRED")
            folders[name] = _oid(row.get("sha"))
        if parts[1:] == ["SKILL.md"]:
            if (row.get("type") != "blob" or row.get("mode", "100644") not in {"100644", "100755"}
                    or name in entries):
                raise ValueError("OFFICIAL_SKILLS_ENTRY_REQUIRED")
            entries[name] = _oid(row.get("sha"))
    if not entries or len(entries) > 200 or set(entries) != set(folders):
        raise ValueError("OFFICIAL_SKILLS_CATALOG_REQUIRED")
    return {"commit": commit, "tree": tree, "source": REPO + "/tree/" + commit + "/skills/.curated",
            "skills": [{"name": name, "package_tree": folders[name], "entry_blob": entries[name],
                        "url": REPO + "/tree/" + commit + "/" + PREFIX + name}
                        for name in sorted(entries)]}


def compare_catalog(catalog, manifest, policy, prior):
    # Existing HOME registry is evidence, not a complete app/plugin inventory.
    known = (manifest.get("status") == "OBSERVED" and
             manifest.get("registry", {}).get("error_count") == 0 and
             isinstance(manifest.get("skills"), list))
    rows = manifest.get("skills", []) if known else []
    retired = set(policy.get("retired_intentionally", []))
    protected = set(policy.get("protected_skills", []))
    prior_rows = {x["name"]: x for x in prior.get("skills", [])}
    fresh_baseline = not bool(prior_rows)
    observations = []
    for entry in catalog["skills"]:
        name = entry["name"]
        old = prior_rows.get(name)
        same = [s for s in rows if s.get("name") == name or
                (str(s.get("name", "")).casefold() == f"{name}:{name}" and
                 str(s.get("plugin_id", "")).casefold().startswith(name + "@"))]
        delta = ("BASELINE" if fresh_baseline else "ADDED" if old is None else
                 "CHANGED" if old["package_tree"] != entry["package_tree"] else "UNCHANGED")
        if name in retired:
            status = "INTENTIONALLY_RETIRED"
        elif not known:
            status = "LOCAL_REGISTRY_UNKNOWN"
        elif not same:
            status = "NOT_IN_HOME_REGISTRY"
        elif len(same) > 1:
            status = "MULTIPLE_NAME_MATCHES_REVIEW"
        else:
            skill = same[0]
            if skill.get("enabled") is not True:
                status = "REGISTERED_DISABLED"
            elif skill.get("git_blob") == entry["entry_blob"]:
                status = "ENTRY_EXACT_MATCH"
            elif skill.get("plugin_id") or skill.get("scope") == "system":
                status = "MANAGED_NAME_MATCH_NO_DIRECT_UPDATE"
            elif skill.get("git_blob"):
                status = "ENTRY_DIFFERS_REVIEW_ONLY"
            else:
                status = "REGISTERED_ENTRY_HASH_UNKNOWN"
        observations.append({**entry, "upstream_delta": delta, "local_status": status,
                             "protected": name in protected or any(s.get("protected") for s in same),
                             "managed": any(s.get("plugin_id") or s.get("scope") == "system" for s in same),
                             "package_equivalence": "NOT_PROVEN"})
    removed = sorted(set(prior_rows) - {x["name"] for x in observations})
    counts = dict(Counter(x["local_status"] for x in observations))
    return {"skills": observations, "local_observed_at": manifest.get("observed_at"),
            "local_registry_known": known, "baseline": fresh_baseline,
            "removed_upstream": removed, "counts": counts,
            "new_or_changed": [x["name"] for x in observations if x["upstream_delta"] in {"ADDED", "CHANGED"}]}


def _report(result):
    lines = ["# 官方 Codex 精选技能目录观察", "",
             "目录：" + result["source"],
             "本地 HOME 注册表观察：" + (result.get("local_observed_at") or "未知"),
             "首次基线不是新发现；同名或入口文本相同不证明完整包相同。仅维护建议，不安装、不更新。",
             "HOME 未注册不等于全平台缺失；平台托管同名能力不要重复安装。", "",
             "## 状态统计", ""]
    lines += ["- " + k + "：" + str(v) for k, v in sorted(result["counts"].items())]
    lines += ["", "## 官方目录增加或改动（相对于上一成功基线）", "",
              "、".join(result["new_or_changed"]) or "无（首次观察不计）", "",
              "上游删除（仅审查，绝不卸载）：" + ("、".join(result["removed_upstream"]) or "无"), "",
              "## 逐项对照（准确来源 / 本机状态 / 上游变化）", ""]
    lines += [f"- [{x['name']}]({x['url']})：{x['local_status']} / {x['upstream_delta']}"
              + ("；用户保护" if x["protected"] else "") + ("；平台托管" if x["managed"] else "")
              for x in result["skills"]]
    return "\n".join(lines) + "\n"


def refresh(root: Path, now=None, *, force=False):
    from .autonomous_intelligence import collection_day_due
    root = root.resolve()
    policy = read_policy(root)
    if not policy.get("enabled") or policy.get("official_skill_catalog") is not True:
        return {"status": "DISABLED"}
    now = now or utc_now()
    result = {"status": "PARTIAL", "observed_at": now, "source": REPO,
              "automatic_install": False, "automatic_update": False}
    try:
        if not force:
            latest = _read_state(root, root / LATEST)
            if latest and not collection_day_due(latest["observed_at"], now):
                return {"status": "NOT_DUE", "observation_status": latest["status"]}
        prior = _read_state(root, root / COMPLETE)
        catalog = fetch_catalog()
        manifest = _read_state(root, root / STATE / "latest.json")
        result.update(catalog, **compare_catalog(catalog, manifest, policy, prior), status="OBSERVED")
        if result["baseline"] or result["new_or_changed"] or result["removed_upstream"]:
            # Preserve evidence across immediate/manual rechecks which report UNCHANGED.
            previous_tree = _oid(prior["tree"]) if prior else "baseline"
            event = {"observed_at": now, "source": result["source"], "previous_tree": previous_tree,
                     "tree": result["tree"], "commit": result["commit"], "baseline": result["baseline"],
                     "new_or_changed": [x for x in result["skills"] if x["name"] in result["new_or_changed"]],
                     "removed_upstream": result["removed_upstream"], "automatic_install": False}
            path = root / STATE / "official-skills-events" / (previous_tree+"-"+result["tree"]+".json")
            if not path.exists():
                _atomic(root, path, json.dumps(event, ensure_ascii=False, indent=2))
        _atomic(root, root / STATE / "official-skills-maintenance.md", _report(result))
        # Commit the comparison baseline only after its event and report are durable.
        _atomic(root, root / COMPLETE, json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        result.update(status="PARTIAL", reason=_reason(error))
    _atomic(root, root / LATEST, json.dumps(result, ensure_ascii=False, indent=2))
    return result


def catalog_summary(root: Path):
    """Read-only summary, including stale complete data after a failed observation."""
    root = root.resolve()
    try:
        policy = read_policy(root)
        if not policy.get("enabled") or policy.get("official_skill_catalog") is not True:
            return {"status": "DISABLED"}
        latest = _read_state(root, root / LATEST)
        complete = _read_state(root, root / COMPLETE)
        return {"status": latest.get("status", "NOT_OBSERVED"), "observed_at": latest.get("observed_at"),
                "last_complete": complete.get("observed_at"), "source_commit": complete.get("commit"),
                "catalog_count": len(complete.get("skills", [])), "counts": complete.get("counts", {}),
                "new_or_changed": len(complete.get("new_or_changed", [])),
                "removed_upstream": len(complete.get("removed_upstream", [])),
                "local_registry_known": complete.get("local_registry_known", False),
                "automatic_install": False, "automatic_update": False}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {"status": "OBSERVATION_UNAVAILABLE"}


def _description(text, name):
    """Accept short one-line publisher strings, never evaluate YAML or the body."""
    error = "OFFICIAL_SKILLS_FRONTMATTER"
    lines = text.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:51]:
        raise ValueError(error)
    fields = {}
    previous = None
    for line in lines[1:lines.index("---", 1)]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if previous and line[0].isspace():
            raise ValueError(error)
        previous = None
        if line.startswith(("name:", "description:")):
            key, raw = line.split(":", 1)
            val = raw.strip()
            if key in fields or not val or val[0] in "|>!&*[{":
                raise ValueError(error)
            if val.startswith('"'):
                val = json.loads(val)
            elif val.startswith("'"):
                if not re.fullmatch(r"'(?:[^']|'')*'", val):
                    raise ValueError(error)
                val = val[1:-1].replace("''", "'")
            if not val.strip() or not val.isprintable() or len(val) > 2000:
                raise ValueError(error)
            fields[key] = val
            previous = key
    if fields.get("name") != name or "description" not in fields:
        raise ValueError(error)
    return fields["description"]


def _catalog_stale(catalog, latest):
    return (latest.get("status") != "OBSERVED" or latest.get("commit") != catalog.get("commit")
            or latest.get("observed_at") != catalog.get("observed_at"))


def cached_catalog(root: Path, *, queries=(), limit=200):
    """List the last successful observation without refreshing or changing state."""
    root = root.resolve()
    policy = read_policy(root)
    if not policy.get("enabled") or policy.get("official_skill_catalog") is not True:
        return {"status": "DISABLED"}
    if not 1 <= limit <= 200:
        raise ValueError("OFFICIAL_SKILLS_LIMIT")
    catalog = _read_state(root, root / COMPLETE)
    latest = _read_state(root, root / LATEST)
    if not catalog:
        return {"status": "NOT_OBSERVED", "last_attempt_status": latest.get("status")}
    if catalog.get("status") != "OBSERVED" or not 1 <= len(catalog["skills"]) <= 200:
        raise ValueError("OFFICIAL_SKILLS_CATALOG_REQUIRED")
    terms = [term.strip().casefold() for term in queries]
    matches = [item for item in catalog["skills"]
               if not terms or any(term in item["name"] for term in terms)]
    return {"status": "OBSERVED", "cached": True, "catalog_stale": _catalog_stale(catalog, latest),
            "last_attempt_status": latest.get("status"), "observed_at": catalog["observed_at"],
            "commit": _oid(catalog["commit"]), "catalog_count": len(catalog["skills"]),
            "matched": len(matches), "skills": matches[:limit], "automatic_install": False,
            "automatic_update": False}


def _cached_description(root, path, attempt_path, result):
    cached = _read_state(root, path)
    attempt = _read_state(root, attempt_path)
    result.update(cached=True, status="NO_MATCHING_PREVIEW",
                  last_attempt_status=attempt.get("status", cached.get("status")))
    if (cached.get("status") != "VERIFIED_ENTRY_DESCRIPTION" or
            any(cached.get(k) != result[k] for k in ("name", "source", "commit", "entry_blob"))):
        return result
    text = cached["publisher_description"]
    if not isinstance(text, str) or not text.isprintable() or not 1 <= len(text) <= 2000:
        raise ValueError("OFFICIAL_SKILLS_FRONTMATTER")
    # Keep flags and local status from the current observation. A previously
    # verified entry describes only the publisher's claims, never execution.
    result.update(status=cached["status"], observed_at=cached["observed_at"],
                  publisher_description=text, entry_bytes=cached["entry_bytes"])
    return result


def preview(root: Path, name: str, *, cached=False):
    """Resolve one explicitly chosen current catalogue entry; inspect verified text only."""
    root = root.resolve()
    if not NAME.fullmatch(name):
        raise ValueError("OFFICIAL_SKILLS_NAME_REQUIRED")
    policy = read_policy(root)
    if not policy.get("enabled") or policy.get("official_skill_catalog") is not True:
        return {"status": "DISABLED"}
    catalog = _read_state(root, root / COMPLETE)
    latest = _read_state(root, root / LATEST)
    selected = [x for x in catalog.get("skills", []) if x["name"] == name]
    if len(selected) != 1:
        return {"status": "NOT_IN_OBSERVED_CATALOG"}
    entry = selected[0]
    source = REPO + "/tree/" + _oid(catalog["commit"]) + "/" + PREFIX + name
    if entry["url"] != source or catalog.get("status") != "OBSERVED":
        raise ValueError("OFFICIAL_SKILLS_CATALOG_REQUIRED")
    result = {"status": "PARTIAL", "name": name, "source": source,
              "commit": _oid(catalog["commit"]), "entry_blob": _oid(entry["entry_blob"]),
              "local_status": entry["local_status"], "protected": entry["protected"],
              "managed": entry["managed"], "catalog_stale": _catalog_stale(catalog, latest),
              "automatic_install": False, "automatic_update": False,
              "entire_package_reviewed": False, "executed": False}
    directory = root / STATE / "official-skill-previews"
    path = directory / (name + ".json")
    attempt = directory / (name + ".attempt.json")
    if cached:
        return _cached_description(root, path, attempt, result)
    try:
        reply = _fetch_json(API + "/git/blobs/" + result["entry_blob"], 524288)
        if (not isinstance(reply, dict) or reply.get("sha") != result["entry_blob"]
                or reply.get("encoding") != "base64" or type(reply.get("size")) is not int
                or not 1 <= reply["size"] <= 131072 or not isinstance(reply.get("content"), str)):
            raise ValueError("OFFICIAL_SKILLS_BLOB_SHAPE")
        data = base64.b64decode("".join(reply["content"].split()), validate=True)
        if len(data) != reply["size"] or _git_blob(data) != result["entry_blob"]:
            raise ValueError("OFFICIAL_SKILLS_BLOB_MISMATCH")
        description = _description(data.decode("utf-8"), name)
        result.update(status="VERIFIED_ENTRY_DESCRIPTION", entry_bytes=len(data),
                      publisher_description=description,
                      qualification="Publisher claim; inspect entire pinned package and compare a real task before adoption.")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, binascii.Error) as error:
        result.update(reason=_reason(error))
    result["observed_at"] = utc_now()
    if result["status"] == "VERIFIED_ENTRY_DESCRIPTION":
        _atomic(root, path, json.dumps(result, ensure_ascii=False, indent=2))
    metadata = {k: result[k] for k in ("status", "observed_at", "commit", "entry_blob", "name")}
    _atomic(root, attempt, json.dumps(metadata, indent=2))
    return result
