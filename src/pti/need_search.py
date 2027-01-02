"""Keep the dashboard and the collector on the same bounded search rotation."""
from __future__ import annotations

import json
from pathlib import Path

from .conversation_signals import instant
from .need_topics import TOPICS
from .protected_roots import check_target
from .recent_needs import include_direction, public_query

_STATUSES = {"DONE", "INCOMPLETE", "LIMITED", "DEFERRED", "UNAVAILABLE"}
_WAITING = {"LIMITED", "DEFERRED"}


def _history(checkpoint, topic):
    """Project fixed enums, counts and dates only. Never expose query text or server errors."""
    try:
        row = checkpoint["needs_searches"][topic]
        status = row["status"]
        if status not in _STATUSES:
            return {}
        at = instant(row["at"])
        served = instant(row["served"]) if row.get("served") else None
        if served and served > at:
            return {}
        info = {"status": status, "at": at.isoformat(), "served": served.isoformat() if served else None}
        if status in {"DONE", "INCOMPLETE"}:
            found, queued = row["found"], row["queued"]
            if type(found) is not int or type(queued) is not int or not 0 <= queued <= found <= 100:
                return {}
            info.update(found=found, queued=queued)
        return info
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError):
        return {}


def _prefer(item, history):
    selected = item.get("prefer_at")
    return bool(selected and (not history.get("served") or instant(selected) > instant(history["served"])))


def _priority(item, checkpoint):
    row = _history(checkpoint, item["id"])
    # Waiting for a quota reset is not a turn. Compare stable topic identities
    # even if yesterday's first choice has moved to a different position.
    return (not _prefer(item, row), row.get("status") not in _WAITING, row.get("served") or "")


def plan_queries(config, checkpoint, active):
    """Select both ordinary lanes and at most one fixed public interest query."""
    queries = [(g.get("domain", "GENERAL"), q, g.get("sort", "stars"), g.get("lane", "UNSPECIFIED"),
                g.get("recency", "pushed")) for g in config.get("query_groups", []) for q in g.get("queries", [])]
    if not queries:
        raise ValueError("AUTONOMOUS_DISCOVERY_QUERY_REQUIRED")
    query_cursor = int(checkpoint.get("query_cursor", 0))
    frontier_cursor = int(checkpoint.get("frontier_query_cursor", 0))
    slots = int(config.get("exploration", {}).get("queries_per_cycle", 1))
    count = min(len(queries), max(1, min(slots, 4)))
    frontier = [q for q in queries if q[3] == "FRONTIER"]
    mature = [q for q in queries if q[3] != "FRONTIER"]
    if frontier and mature and count >= 2:
        cursor = (query_cursor - frontier_cursor) % len(mature)
        frontier_count = min(len(frontier), max(count - len(mature),
                             1 + (count > 2 and query_cursor % 2 == 1)))
        selected = [frontier[(frontier_cursor + i) % len(frontier)] for i in range(frontier_count)]
        selected += [mature[(cursor + i) % len(mature)] for i in range(count - frontier_count)]
    else:
        selected = [queries[(query_cursor + i) % len(queries)] for i in range(count)]
    choices = [x for x in active if x["id"] in TOPICS]
    # Stable tie-break by current local relevance. A normal query may already
    # cover this topic, in which case there is no need to send it twice.
    for item in sorted(choices, key=lambda x: _priority(x, checkpoint)):
        planned, regular = include_direction(selected, [item], 0)
        if len(regular) < len(planned):
            history = _history(checkpoint, item["id"])
            if _prefer(item, history) or history.get("status") in _WAITING:
                # A query blocked at the end of the last batch gets the first
                # request next time, within the existing per-cycle allowance.
                planned = [planned[-1], *regular]
            return planned, regular, item["id"]
    return selected, selected, None


def _template(topic):
    return public_query([{"id": topic}])[1] + " pushed:>="


def focus_query(groups, topic):
    if not topic:
        return None
    prefix = _template(topic)
    return next((g["queries"][0] for g in groups if g["queries"][0].startswith(prefix)), None)


def from_active_search(context, active):
    """Only sort an already eligible fresh review. No changes to its data or permissions."""
    if not active:
        return False
    prefixes = tuple(_template(x["id"]) for x in active if x["id"] in TOPICS)
    evidence = context.get("discovery_provenance")
    return isinstance(evidence, list) and any(
        isinstance(hit, dict) and hit.get("source_type") == "GITHUB_RADAR"
        and isinstance(hit.get("source_query"), str) and hit["source_query"].startswith(prefixes)
        for hit in evidence)


def record_search(checkpoint, topic, query, radar, queued, now):
    """Count only results returned by this exact search and its own new review packets."""
    previous = _history(checkpoint, topic)
    failure = next((x for x in radar.failures if x.get("query") == query), None)
    found = getattr(radar, "search_counts", {}).get(query)
    row = {"at": now, "status": "UNAVAILABLE", "served": now}
    if failure:
        code = failure.get("cause") or failure.get("code")
        if code in {"RATE_LIMIT", "RATE_LIMIT_DEFERRED", "REQUEST_BUDGET_EXCEEDED"}:
            row.update(status="DEFERRED" if code == "REQUEST_BUDGET_EXCEEDED" else "LIMITED",
                       served=previous.get("served"))
        elif code == "INCOMPLETE_SEARCH" and found is not None:
            row.update(status="INCOMPLETE", found=found, queued=queued)
    elif found is not None:
        row.update(status="DONE", found=found, queued=queued)
    if not isinstance(checkpoint.get("needs_searches"), dict):
        checkpoint["needs_searches"] = {}
    checkpoint["needs_searches"][topic] = row
    if row["status"] not in _WAITING:
        checkpoint["needs_cursor"] = int(checkpoint.get("needs_cursor", 0)) + 1


def _local(root, relative, limit):
    path = root / relative
    if check_target(root, path) != path or path.is_symlink():
        raise ValueError("INVALID_SEARCH_PATH")
    if not path.exists():
        return {}
    info = path.stat()
    if not path.is_file() or info.st_size > limit or info.st_nlink != 1:
        raise ValueError("INVALID_SEARCH_FILE")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("INVALID_SEARCH_STATE")
    return data


def search_progress(root, summary):
    """Local projection only. Reading the page never consumes a query or a preference."""
    if not summary.get("active"):
        return summary
    root = Path(root).absolute()
    try:
        config = _local(root, "config/discovery.json", 256 * 1024)
        checkpoint = _local(root, "state/autonomous-intelligence.json", 8 * 1024 * 1024)
        _, _, topic = plan_queries(config, checkpoint, summary["active"]) if config else ([], [], None)
        active = []
        for item in summary["active"]:
            history = _history(checkpoint, item["id"]) if item["id"] in TOPICS else {}
            focus = item["id"] == topic
            active.append({**item, "next": focus, "preferred": focus and _prefer(item, history),
                           "lookup": {k: v for k, v in history.items() if k != "served"}})
        return {**summary, "active": active, "can_search": topic is not None}
    except (OSError, ValueError, KeyError, AttributeError, TypeError, RecursionError, RuntimeError, OverflowError):
        return {**summary, "can_search": False, "search_unavailable": True}
